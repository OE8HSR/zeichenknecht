"""The web server: upload, plan, settings, plotting, switching to saxi, protection against foreign pages."""
import json
import os
import socket
import stat
import time
import urllib.error
import urllib.request

from rig import EXAMPLES, SRC, Rig, check, finish, folder, key, start

T = folder()
D = T + "/data"
with socket.socket() as s:
    s.bind(("", 0))
    PORT = s.getsockname()[1]
# a stand-in for systemctl that writes down what it is asked to do
os.makedirs(T + "/units")
with open(T + "/systemctl", "w") as f:
    f.write(f'#!/bin/sh\necho "$@" >> {T}/calls\n[ "$1" = is-active ] && echo inactive\nexit 0\n')
os.chmod(T + "/systemctl", stat.S_IRWXU)
os.makedirs(D)
with open(D + "/config.json", "w") as f:
    f.write("{}")
rig = Rig(D, 20)
start(SRC + "/web.py", D, str(PORT), ZEICHENKNECHT_SYSTEMCTL=T + "/systemctl", ZEICHENKNECHT_UNITS=T + "/units")


def http(path, data=None, method=None, headers=None, api="/api/"):
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
    r = urllib.request.Request(f"http://localhost:{PORT}{api}{path}", data=data, method=method,
                               headers={"X-Zeichenknecht": "1"} if headers is None else headers)
    try:
        with urllib.request.urlopen(r, timeout=30) as h:
            code, body = h.status, h.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    try:
        return code, json.loads(body)
    except ValueError:
        return code, body


def refused(name, answer, code, reason):
    check(name, answer[0] == code and key(answer[1].get("error")) == reason, str(answer)[:150])


def planned(fid):
    for _ in range(300):
        d = http("files/" + fid)[1]
        if d["planner"]["state"] in ("done", "error"):
            return d
        time.sleep(0.1)
    raise AssertionError("planning takes too long")


def upload(name, data=None):
    if data is None:
        with open(f"{EXAMPLES}/{name}", "rb") as f:
            data = f.read()
    return http("files?name=" + name, data)


for _ in range(50):
    try:
        http("files")
        break
    except OSError:
        time.sleep(0.2)

code, page = http("", api="/")
check("page is served", code == 200 and b"app.js" in page)
check("texts are served", http("locales/de.json", api="/")[1]["stop"] == "Stopp")
check("nothing outside of the folder", http("../config.py", api="/")[0] == 404 and http("locales/../../web.py", api="/")[0] == 404)
refused("foreign host name", http("status", headers={"Host": "evil.example.com"}), 403, "error.unknown_host")
refused("request from a foreign page", http("cmd", {"cmd": "home"}, headers={}), 403, "error.not_allowed")
refused("internal commands are not open", http("cmd", {"cmd": "start"}), 400, "error.not_allowed")

refused("empty file", upload("x.svg", b" " * 0 or b""), 400, "file.empty")
refused("not an SVG", upload("x.svg", b"hello"), 400, "svg.not_svg")
bad = upload("bad.svg", b"<svg")[1]["id"]
check("broken SVG is explained", key(planned(bad)["planner"]["error"]) == "svg.invalid")
fid = upload("three-colors.svg")[1]["id"]
d = planned(fid)
check("drawing is planned", d["planner"]["state"] == "done" and len(d["meta"]["layers"]) == 3)
check("starts with paper for the smallest common model", d["settings"]["paper"] == [210, 297] and d["meta"]["machine"] == [300, 218])
layers = d["meta"]["layers"]
check("preview data", http(f"files/{fid}/plans/{d['plan']}/l0.bin")[0] == 200)
check("preview picture", http(f"files/{fid}/plans/{d['plan']}/thumb.png")[1][:4] == b"\x89PNG")

job = lambda d: {"file": fid, "plan": d["plan"], "layers": [layers[0]["id"]], "pen": "A", "label": "Red"}
http("cmd", {"cmd": "home"})
refused("no plot before a model is chosen", http("plot", job(d)), 409, "settings.choose_model")
c = http("config", {"model": "a3", "language": "de"}, "PUT")[1]
check("choose a model", c["config"]["model"] == "a3" and c["machine"] == [430, 297])
refused("plan for another machine", http("plot", job(d)), 409, "plan.other_machine")
check("the old picture stays until it is planned again", all("thumb" in f for f in http("files")[1] if f["id"] != bad))
d = planned(fid)
check("planned again for the new machine", d["meta"]["machine"] == [430, 297])
check("new drawings start with A3", planned(upload("mountains.svg")[1]["id"])["settings"]["paper"] == [297, 420])
refused("value out of range", http(f"files/{fid}/settings", {"margin": 999}, "PUT"), 400, "settings.range")
s = http(f"files/{fid}/settings", {**d["settings"], "speed": 20, "orient": "landscape"}, "PUT")[1]
check("settings are saved", s["settings"]["speed"] == 20 and s["plan"] != d["plan"])
d = planned(fid)

r = http("plot", job(d))
check("plot starts", r[0] == 200 and r[1]["ok"], str(r))
rig.wait(lambda s: s["job"] and s["job"]["path"] > 1)
st = http("status")[1]
check("status shows the plot", st["job"]["file"] == fid and st["job"]["layerName"] == "Red" and "free" in st["system"])
refused("settings are locked during a plot", http("config", {"model": "v3"}, "PUT"), 409, "motor.locked")
refused("file is locked during a plot", http("files/" + fid, method="DELETE"), 409, "file.plotting")
refused("no shutdown during a plot", http("system", {"action": "poweroff"}), 409, "error.plot_running")
open(T + "/units/zeichenknecht-saxi.service", "w").close()
refused("no saxi during a plot", http("saxi", {"action": "on"}), 409, "error.plot_running")
http("cmd", {"cmd": "cancel"})
rig.idle()
d = http("files/" + fid)[1]
check("progress is shown", 0 < d["progress"][str(layers[0]["id"])]["path"])
r = http("plot", {**job(d), "resume": True})
at = rig.wait(lambda s: s["job"])["job"]["path"]
check("continue after cancelling", r[1]["ok"] and at >= d["progress"][str(layers[0]["id"])]["path"], str(at))
refused("nothing is discarded during a plot", http(f"files/{fid}/forget", {"layers": [layers[0]["id"]]}), 409, "file.plotting")
rig.wait(lambda s: s["state"] == "drawing")
http("cmd", {"cmd": "stop"})
s = rig.idle()
check("stopped, position still known", s["homed"] and key(s["msg"]) == "motor.stopped_resumable", str(s["msg"]))
check("cancel the stopped plot", str(layers[0]["id"]) not in http(f"files/{fid}/forget", {"layers": [layers[0]["id"]]})[1]["progress"])
before = len(rig.ebb()["trace"])
r = http("plot", job(d))
check("start it again", r[1]["ok"] and rig.wait(lambda s: s["job"])["job"]["path"] < 3)
rig.wait(lambda s: s["job"] and s["job"]["path"] > 2)
http("cmd", {"cmd": "pause"})
rig.wait(lambda s: s["state"] == "paused")
http("cmd", {"cmd": "cancel"})
s = rig.idle()
check("cancel while paused, carriage in the corner", s["pos"] == [0, 0] and key(s["msg"]) == "motor.cancelled")
check("new sheet forgets the progress", http(f"files/{fid}/progress", method="DELETE")[1]["progress"] == {})

check("hand over to saxi", http("saxi", {"action": "on"})[0] == 200)
check("take it back", http("saxi", {"action": "off"})[0] == 200)
check("shut down", http("system", {"action": "poweroff"})[0] == 200)
refused("unknown system command", http("system", {"action": "halt"}), 400, "error.unknown_command")
with open(T + "/calls") as f:
    calls = [c for c in f.read().split("\n") if c and "is-active" not in c]
check("only the expected system calls", calls == ["start zeichenknecht-saxi", "stop zeichenknecht-saxi", "start zeichenknecht-motor", "poweroff"], str(calls))

p = http("pens")[1]
check("four pens without a name", [x["name"] for x in p["pens"]] == [""] * 4)
refused("pen height out of range", http("pens", {"pens": [{**p["pens"][0], "up": 120}]}, "PUT"), 400, "settings.range")
refused("the last pen stays", http("pens", {"pens": []}, "PUT"), 400, "pens.last")
check("delete a drawing", http("files/" + fid, method="DELETE")[1]["ok"] and http("files/" + fid)[0] == 404)
finish()
