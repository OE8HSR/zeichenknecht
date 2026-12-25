"""A drawing that is one single long line: the progress moves on within the line, also after a pause."""
import json
import os
import sys

import numpy as np
from rig import Rig, check, finish, folder, make_plan, planned, write_svg

T = folder()
D = T + "/data"
P = D + "/files/a/plans/p"
sys.argv = ["web.py", D]
import web  # noqa: E402  reads the data folder from the command line

a = np.linspace(0, 40 * np.pi, 3000)
points = np.column_stack((90 + a * .45 * np.cos(a), 70 + a * .45 * np.sin(a)))
write_svg(T + "/a.svg", '<path fill="none" stroke="#000" d="M' + "L".join(f"{x:.3f} {y:.3f}" for x, y in points) + '"/>')
os.makedirs(D + "/files/a/plans")
meta = make_plan(T + "/a.svg", P, {"paper": [297, 210], "speed": 60}, T + "/cache.npz")
layer = meta["layers"][0]
check("the drawing is one line", layer["paths"] == 1)
sl = np.load(P + f"/l{layer['id']}_slices.npy")
start = np.load(P + f"/l{layer['id']}_start.npy")[0]
where = start + np.cumsum(sl[:, 1:], axis=0)

# the preview line of the browser: its share of the length has to end where the pen is
with open(P + f"/l{layer['id']}.bin", "rb") as f:
    n, count = np.frombuffer(f.read(8), np.uint32)
    f.read(4 * (n + 1) + 8 * n)
    preview = np.frombuffer(f.read(), np.float32).reshape(-1, 2)
if meta["turned"]:
    preview = np.column_stack((preview[:, 1], meta["settings"]["paper"][0] - preview[:, 0]))
way = np.concatenate(([0], np.cumsum(np.hypot(*np.diff(preview, axis=0).T))))
off = 0
for k in range(1, len(sl), 97):
    w = web.with_part("a", "p", layer["id"], {"path": 0, "paths": 1, "slice": k})["way"] * way[-1]
    tip = np.array([np.interp(w, way, preview[:, i]) for i in (0, 1)])
    off = max(off, np.hypot(*(tip - where[k - 1] / 80)))
check("the drawn part ends at the pen", off < 2, f"{off:.2f} mm")

rig = Rig(D, 20)
part = lambda s: web.with_part("a", "p", s["job"]["layer"], s["job"])["part"]
rig.cmd("home")
rig.cmd("start", dir=P, file="a", layers=[layer["id"]])
seen = [part(rig.wait(lambda s, f=f: s["job"] and part(s) > f)) for f in (0, .1, .2, .3)]
check("progress moves on within the line", seen == sorted(set(seen)) and seen[-1] < .6, str(seen))
rig.cmd("pause")
s = rig.wait(lambda s: s["state"] == "paused")
check("paused in the middle", .3 < part(s) < .7, str(part(s)))
rig.cmd("cancel")
rig.idle()
with open(D + "/progress/a.json") as f:
    saved = json.load(f)["layers"][str(layer["id"])]
now = web.with_part("a", "p", layer["id"], saved)["part"]
check("the saved progress knows the place", abs(now - part(s)) < .01, str(now))
rig.cmd("start", dir=P, file="a", layers=[layer["id"]], path=0, slice=saved["slice"], elapsed=saved["elapsed"])
check("continues from there", part(rig.wait(lambda s: s["job"] and s["state"] == "drawing")) > now - .02)
rig.idle()
check("finished, and nothing is missing at a second pass",
      web.with_part("a", "p", layer["id"], {"path": 1, "paths": 1, "slice": 0})["part"] == 0
      and web.with_part("a", "p", layer["id"], {"path": 1, "paths": 2, "slice": len(sl)})["part"] == 1)
check("a missing plan only costs the detail", web.with_part("a", "gone", 0, {"path": 0, "paths": 1, "slice": 5})["part"] == 0)
finish()
