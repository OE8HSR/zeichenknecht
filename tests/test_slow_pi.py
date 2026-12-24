"""A Pi that is busy and needs long to start a plot: nothing may be drawn twice."""
import threading
import time

import numpy as np
from rig import SRC, Rig, check, difference, drawn, finish, folder, key, make_plan, planned, write_svg

T = folder()
write_svg(T + "/a.svg", '<path d="M10 10H100V60H10Z" fill="none" stroke="#000"/>')
make_plan(T + "/a.svg", T + "/plan", {"paper": [297, 210]}, T + "/cache.npz")
with open(T + "/slow.py", "w") as f:      # motor.py, but reading a plan takes much longer
    f.write(f"""import runpy, sys, time
sys.path.insert(0, {SRC!r})
import numpy
load = numpy.load
numpy.load = lambda *a, **k: (time.sleep(0.5), load(*a, **k))[1]
sys.argv[0] = {SRC + "/motor.py"!r}
runpy.run_path(sys.argv[0], run_name="__main__")
""")
rig = Rig(T + "/data", 6)
rig.kill(rig.motor)
rig.start_motor(T + "/slow.py")
rig.cmd("home")
job = {"dir": T + "/plan", "file": "a", "layers": [0]}

answers = []
clicks = [threading.Thread(target=lambda: answers.append(rig.cmd("start", **job))) for _ in range(3)]
for c in clicks:
    c.start()
time.sleep(0.3)
r = rig.cmd("jog", dx=10, dy=0)
check("no moving by hand while the plot is starting", key(r["error"]) == "motor.locked")
for c in clicks:
    c.join()
check("three clicks start one plot", sorted(a["ok"] for a in answers) == [False, False, True], str(answers))
check("the answer comes when the plot is running", rig.status()["job"] is not None)
s = rig.idle()
check("finished", key(s["msg"]) == "motor.done")
time.sleep(1)
t = rig.ebb()["trace"]
check("everything is drawn once", (np.diff(np.array(t)[:, 0]) > 0).sum() == 1)
check("and correctly", max(difference(planned(T + "/plan", 0), drawn(t))) < 0.05)
r = rig.cmd("start", **{**job, "layers": [0], "path": 0})
check("the next plot can start", r["ok"], str(r["error"]))
rig.cmd("stop")
rig.idle()

rig.kill(rig.plotter)
rig.wait(lambda s: not s["connected"])
r = rig.cmd("start", **job)
check("start without a plotter is refused", not r["ok"], str(r["error"]))
rig.start_plotter()
rig.wait(lambda s: s["connected"], 15)
rig.cmd("home")
r = rig.cmd("start", **job)
check("and possible again after plugging it in", r["ok"], str(r["error"]))
finish()
