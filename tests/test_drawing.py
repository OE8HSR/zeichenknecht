"""The plotter draws exactly what the SVG contains, also after pauses and changes of speed."""
import time

import numpy as np
from rig import Rig, check, dense, difference, drawn, finish, folder, key, make_plan, write_svg

import svgread

T = folder()
body = ('<circle cx="60" cy="60" r="35"/><path d="M10 10 L90 15 L20 25 L95 30"/>'
        '<path d="M120 20c40 0 40 60 0 60s-20 40 20 40"/>'
        + "".join(f'<path d="M{100 + i * 2} 100 l3 {5 + i % 7} l-3 2"/>' for i in range(30)))
write_svg(T + "/a.svg", f'<g fill="none" stroke="red">{body}</g>')
meta = make_plan(T + "/a.svg", T + "/plan", {"paper": [297, 210], "orient": "landscape", "fit": False, "center": False,
                                             "clip": False}, T + "/cache.npz")
d = svgread.read(T + "/a.svg")
want = dense([(d["pts"][j], d["pts"][j + 1]) for k in range(len(d["off"]) - 1)
              for j in range(d["off"][k], d["off"][k + 1] - 1)])
job = {"dir": T + "/plan", "file": "a", "layers": [meta["layers"][0]["id"]]}

rig = Rig(T + "/data", 10)
r = rig.cmd("start", **job)
check("start without home position is refused", key(r.get("error")) == "motor.home_first")
check("set home position", rig.cmd("home")["ok"])
s = rig.plot(**job)
check("message at the end", key(s["msg"]) == "motor.done", str(s["msg"]))
e = rig.ebb()
x = max(difference(want, drawn(e["trace"])))
check("drawing matches the SVG", x < 0.12, f"{x:.3f} mm")
check("carriage is back home", e["pos"] == [0, 0])
begin = len(e["trace"])

rig.cmd("start", **job)
for i in range(4):
    time.sleep(0.25)
    rig.cmd("pause")
    s = rig.wait(lambda s: s["state"] == "paused")
    check(f"pause {i + 1}: pen is up", not s["down"])
    rig.cmd("jog", dx=7, dy=-3)
    rig.cmd("jog", dx=7, dy=3)
    rig.cmd("resume")
rig.idle()
e = rig.ebb()
x = max(difference(want, drawn(e["trace"], begin)))
check("exact after 4 pauses with moves by hand", x < 0.12, f"{x:.3f} mm")
begin = len(e["trace"])

rig.cmd("start", **job)
time.sleep(0.2)
rig.cmd("feed", value=0.4)
time.sleep(0.5)
rig.cmd("feed", value=1)
rig.idle()
e = rig.ebb()
x = max(difference(want, drawn(e["trace"], begin)))
check("exact after changes of speed", x < 0.12, f"{x:.3f} mm")
check("highest step rate is allowed", e["maxrate"] <= 24.01, f"{e['maxrate']:.1f} steps/ms")
check("no line is left out", np.isfinite(want).all() and len(d["off"]) == 34)
finish()
