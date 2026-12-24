"""Paper that lies sideways, and a power failure in the middle of a large drawing."""
import time

import numpy as np
from rig import EXAMPLES, Rig, check, dense, difference, drawn, finish, folder, key, make_plan

import planner
import svgread

T = folder()
svg = EXAMPLES + "/moon.svg"
settings = {"margin": 40, "speed": 100, "accel": 1000, "paper": [297, 420], "machine": [430, 297]}
m = make_plan(svg, T + "/plan", settings, T + "/cache.npz")
check("paper lies sideways", m["turned"])
raw = svgread.read(svg)
P, *_ = planner.place(raw["pts"], raw["page"], {**planner.DEFAULTS, **m["settings"]})
P = np.column_stack((P[:, 1], 297 - P[:, 0]))         # top edge on the left
want = dense([(P[j], P[j + 1]) for k in range(len(raw["off"]) - 1)
              for j in range(raw["off"][k], raw["off"][k + 1] - 1)], 0.05)

rig = Rig(T + "/data", 60)
job = {"dir": T + "/plan", "file": "a"}
rig.cmd("home")
rig.cmd("start", **job, layers=[0])
time.sleep(4)
rig.kill(rig.motor)
first = rig.ebb()["trace"]
rig.kill(rig.plotter)
rig.start_plotter()
rig.start_motor()
check("home position is needed after a power failure", not rig.status()["homed"])
p = rig.progress(0)
check("progress is saved", 0 < p["path"] < p["paths"], f"line {p['path']} of {p['paths']}")
rig.cmd("home")
rig.resume(0, **job)
s = rig.idle(120)
check("finished", key(s["msg"]) == "motor.done", str({k: s[k] for k in ("state", "msg", "err", "job", "homed", "pos")}))
got = np.concatenate([drawn(first), drawn(rig.ebb()["trace"])])
missing, extra = difference(want, got)
check("complete and exact in spite of the failure", max(missing, extra) < 0.12, f"missing {missing:.3f} mm, extra {extra:.3f} mm")
finish()
