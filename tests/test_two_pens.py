"""Several layers in one go, ending in the middle, and two pens without any offset."""
import time

import numpy as np
from rig import Rig, check, difference, drawn, finish, folder, key, make_plan, planned, write_svg

import web

T = folder()
rng = np.random.default_rng(7)


def layer(name, x0):
    u = lambda a, b: rng.uniform(a, b)
    ls = [(x0 + u(0, 40), u(10, 120), x0 + u(0, 40), u(10, 120)) for _ in range(14)]
    return (f'<g inkscape:groupmode="layer" inkscape:label="{name}" fill="none" stroke="#000">'
            + "".join(f'<path d="M{a:.2f} {b:.2f}L{c:.2f} {d:.2f}"/>' for a, b, c, d in ls) + "</g>")


write_svg(T + "/a.svg", layer("1-black", 5) + layer("2-gold", 60) + layer("2-small", 120))
P = T + "/plan"
m = make_plan(T + "/a.svg", P, {**web.clean({"paper": [297, 210]}), "machine": [430, 297]}, T + "/cache.npz")
L = {l["name"]: l["id"] for l in m["layers"]}
check("layers of the drawing are found", list(L) == ["1-black", "2-gold", "2-small"], f"{m['layerMode']} {list(L)}")
black, gold, small = L.values()

rig = Rig(T + "/data", 6)
job = {"dir": P, "file": "a", "labels": {str(gold): "Gold pen", str(small): "Small"}}
rig.cmd("home")
r = rig.cmd("start", **job, layers=[gold, small], off=True)
check("start with two layers", r["ok"], str(r.get("error", "")))
check("name of the first layer", rig.wait(lambda s: s["job"])["job"]["layerName"] == "Gold pen")
s = rig.wait(lambda s: s["job"] and s["job"]["layer"] == small and s["job"]["path"] > 3)
check("second layer follows without a stop", s["job"]["layerName"] == "Small" and rig.progress(gold)["done"])
rig.cmd("cancel")
s = rig.idle()
p = rig.progress(small)
check("ended in the second layer", 3 < p["path"] < p["paths"] and not p["done"], str(p))
check("motors still hold after ending", s["motors"] and s["homed"])
r = rig.resume(small, **job, off=True)
check("continue", r["ok"], str(r.get("error", "")))
s = rig.wait(lambda s: s["state"] == "ready" and not s["job"] and not s["motors"])
check("finished, motors went off", rig.progress(small)["done"] and key(s["msg"]) == "motor.done_off" and not s["homed"])
missing, extra = difference(planned(P, gold, small), drawn(rig.ebb()["trace"]))
check("both layers are complete", missing < 0.15, f"{missing:.3f} mm")
check("nothing else was drawn", extra < 0.15, f"{extra:.3f} mm")

begin = len(rig.ebb()["trace"])
rig.cmd("home")
for pen, l in (("A", black), ("B", gold)):
    rig.cmd("setPen", id=pen, up=60, down=30)
    if pen == "B":
        r = rig.cmd("setZero", file="a")
        check("saving while standing in the corner changes nothing", key(r.get("error")) == "motor.not_at_zero")
    rig.plot(**job, layers=[l])
x = max(difference(planned(P, black, gold), drawn(rig.ebb()["trace"], begin)))
check("two layers with two pens fit together", x < 0.15, f"{x:.3f} mm")

# The mistake that spoiled a real plot: go to the cross, then drive on to the corner and save there
begin = len(rig.ebb()["trace"])
rig.cmd("newSheet", file="a")
rig.cmd("setPen", id="A", up=60, down=30)
rig.cmd("mark", file="a")
s = rig.idle()
check("the cross is the zero point", s["cross"] and s["origin"] == [5, 5] and s["shift"] == [0, 0] and s["atZero"], str(s["origin"]))
lines = len(rig.ebb()["trace"])
rig.plot(**job, layers=[black])
rig.cmd("setPen", id="B", up=60, down=30)
rig.cmd("goto", to="zero", file="a")
s = rig.wait(lambda s: s["atZero"] and s["state"] == "ready")
check("the pen stands on the cross", np.allclose(s["pos"], [5, 5], atol=0.013), str(s["pos"]))
rig.cmd("jog", dx=-10, dy=-10, file="a")
rig.wait(lambda s: s["pos"] == [0, 0] and s["state"] == "ready")
r = rig.cmd("setZero", file="a")
check("5 mm next to the cross is refused", key(r["error"]) == "motor.zero_far" and r["error"]["args"] == {"x": -5.0, "y": -5.0}
      and rig.status()["shift"] == [0, 0], str(r["error"]))
after = len(rig.ebb()["trace"])
rig.plot(**job, layers=[gold])
t = rig.ebb()["trace"]
x = max(difference(planned(P, gold), drawn(t, after)))
check("and the second pen still fits", x < 0.15, f"{x:.3f} mm")

rig.cmd("goto", to="zero", file="a")
rig.wait(lambda s: s["atZero"] and s["state"] == "ready")
check("going there for one drawing does not count for another", key(rig.cmd("setZero", file="b")["error"]) == "motor.not_at_zero")

# The simple way: go there, correct, set to zero
rig.cmd("setPen", id="C", up=60, down=30)
check("another pen has to go there first", key(rig.cmd("setZero", file="a")["error"]) == "motor.not_at_zero")
rig.cmd("goto", to="zero", file="a")
rig.wait(lambda s: s["atZero"] and s["state"] == "ready")
rig.cmd("jog", dx=1.2, dy=-0.8, file="a")
rig.wait(lambda s: abs(s["pos"][0] - 6.2) < 0.02 and s["state"] == "ready")
r = rig.cmd("setZero", file="a")
check("set to zero", r["ok"] and np.allclose(rig.status()["shift"], [1.2, -0.8], atol=0.013), str(rig.status()["shift"]))
after = len(rig.ebb()["trace"])
rig.plot(**job, layers=[small])
x = max(difference(planned(P, small) + (1.2, -0.8), drawn(rig.ebb()["trace"], after)))
check("the third pen is corrected by exactly this", x < 0.15, f"{x:.3f} mm")
rig.cmd("goto", to="zero", file="a")
s = rig.wait(lambda s: s["atZero"] and s["state"] == "ready")
check("going there again leads to the same place", np.allclose(s["pos"], [6.2, 4.2], atol=0.02), str(s["pos"]))
rig.cmd("setZero", file="a")
check("setting it twice changes nothing", np.allclose(rig.status()["shift"], [1.2, -0.8], atol=0.013))

# A correction never reaches another drawing or a new sheet
rig.cmd("goto", to="zero", file="b")
s = rig.wait(lambda s: s["atZero"] and s["state"] == "ready" and s["sheet"] == "b")
check("another drawing starts at zero, without a cross at the corner", s["shift"] == [0, 0] and not s["cross"] and s["pos"] == [0, 0])
rig.cmd("goto", to="zero", file="a")
s = rig.wait(lambda s: s["atZero"] and s["state"] == "ready" and s["sheet"] == "a")
check("the first drawing has kept its zero point", s["cross"] and np.allclose(s["shift"], [1.2, -0.8], atol=0.013))
time.sleep(4)
rig.kill(rig.motor)
rig.start_motor()
s = rig.status()
check("also after a crash", s["homed"] and s["cross"] and np.allclose(s["shift"], [1.2, -0.8], atol=0.013))
rig.cmd("newSheet", file="a")
s = rig.status()
check("a new sheet starts at zero", s["shift"] == [0, 0] and not s["cross"])
finish()
