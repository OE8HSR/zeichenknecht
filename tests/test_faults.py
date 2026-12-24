"""Emergency stop, crash, loss of USB and power, zero point, limits of the machine."""
import json
import time

import numpy as np
from rig import Rig, check, difference, drawn, finish, folder, key, make_plan, planned, write_svg

T = folder()
body = ('<circle cx="60" cy="60" r="35"/><path d="M10 10 L90 15 L20 25 L95 30"/>'
        + "".join(f'<path d="M{100 + i * 2} 100 l3 {5 + i % 7} l-3 2"/>' for i in range(30)))
write_svg(T + "/a.svg", f'<g fill="none" stroke="red">{body}</g><g fill="none" stroke="blue">'
                        '<rect x="20" y="105" width="50" height="20" rx="5"/></g>')
meta = make_plan(T + "/a.svg", T + "/plan", {"paper": [297, 210], "orient": "landscape", "fit": False, "center": False,
                                             "clip": False}, T + "/cache.npz")
red, blue = (l["id"] for l in meta["layers"])
job = {"dir": T + "/plan", "file": "a"}
rig = Rig(T + "/data", 10)
still = lambda: rig.wait(lambda s: s["state"] == "ready")


def draw_blue(shift, name):
    begin = len(rig.ebb()["trace"])
    rig.plot(**job, layers=[blue])
    x = max(difference(planned(T + "/plan", blue) + shift, drawn(rig.ebb()["trace"], begin)))
    check(name, x < 0.12, f"{x:.3f} mm")


rig.cmd("home")
rig.cmd("start", **job, layers=[red])
time.sleep(0.5)
rig.cmd("stop")
s = rig.idle()
e = rig.ebb()
check("emergency stop: position from the step counter", abs(s["pos"][0] - sum(e["pos"]) / 160) < 0.02, str(s["pos"]))
rig.resume(red, **job)
rig.idle()
missing = difference(planned(T + "/plan", red), drawn(rig.ebb()["trace"]))[0]
check("complete after an emergency stop", missing < 0.7, f"{missing:.2f} mm")

rig.cmd("start", **job, layers=[red])
time.sleep(0.45)
rig.kill(rig.motor)
rig.start_motor()
s = rig.status()
check("position is still known after a crash", s["homed"], str(s["pos"]))

rig.kill(rig.plotter)
s = rig.wait(lambda s: not s["connected"])
check("lost connection is reported", s["state"] == "disconnected", str(s["err"]))
rig.start_plotter()
s = rig.wait(lambda s: s["connected"])
check("home position is needed after a restart of the plotter", not s["homed"])


def saved():
    with open(T + "/data/motor.json") as f:
        return json.load(f)["homed"]


end = time.time() + 5
while saved() and time.time() < end:
    time.sleep(0.1)
check("and this is saved", not saved())

# There is one zero point for all pens. It only changes when somebody goes there and sets it.
rig.cmd("home")
rig.cmd("setPen", id="B", up=60, down=30)
r = rig.cmd("setZero", file="a")
check("setting zero without going there is refused", key(r.get("error")) == "motor.not_at_zero" and rig.status()["shift"] == [0, 0])
rig.cmd("mark", file="a")
still()
rig.cmd("jog", dx=0.7, dy=-0.4)
rig.wait(lambda s: s["state"] == "ready" and abs(s["pos"][0] - 5.7) < 0.02)
rig.cmd("setZero", file="a")
s = rig.status()
check("new zero point at the cross", np.allclose(s["shift"], [0.7, -0.4], atol=0.013), str(s["shift"]))
draw_blue((0.7, -0.4), "plot is moved by exactly this shift")
rig.cmd("setPen", id="A", up=60, down=30)
check("changing the pen keeps the zero point", np.allclose(rig.status()["shift"], [0.7, -0.4], atol=0.013))
draw_blue((0.7, -0.4), "another pen draws at the same zero point")
rig.cmd("mark", file="a")
time.sleep(0.1)
check("a new cross starts at the original zero point", still()["shift"] == [0, 0])

rig.cmd("jog", dx=-50, dy=-50)
time.sleep(0.1)
s = still()
check("moving by hand ends at the limit", min(s["pos"]) >= 0, str(s["pos"]))
for _ in range(3):
    rig.cmd("jog", dx=50, dy=50)
rig.wait(lambda s: s["pos"][0] > 149 and s["state"] == "ready")
rig.cmd("jog", dx=0, dy=50)
rig.wait(lambda s: s["pos"][1] > 199 and s["state"] == "ready")
rig.cmd("setZero", scope="paper")
r = rig.cmd("start", **job, layers=[red])
check("plot outside of the machine is refused", key(r.get("error")) in ("motor.too_wide", "motor.too_deep"), str(r["error"]))

open(rig.link + ".nopower", "w").close()
rig.wait(lambda s: not s["homed"], 8)
check("loss of motor power is noticed", True)
t = np.array(rig.ebb()["trace"])
check("never outside of the machine", t[:, 1:].min() > -0.31 and t[:, 1].max() < 430.31 and t[:, 2].max() < 297.31)
finish()
