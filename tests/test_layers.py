"""Layers made by circling, and the motor switch before, during and after a plot."""
import time

import numpy as np
from rig import Rig, check, cKDTree, finish, folder, key, make_plan, write_svg

import svgread
import web

T = folder()
rng = np.random.default_rng(4)
lines = [(x, y, x + rng.uniform(-5, 5), y + rng.uniform(-5, 5)) for x in range(10, 170, 8) for y in range(10, 130, 8)]
write_svg(T + "/a.svg", '<g fill="none" stroke="#0000ff">'
          + "".join(f'<path d="M{a:.3f} {b:.3f}L{c:.3f} {d:.3f}"/>' for a, b, c, d in lines) + "</g>")


def plan(name="plan", **k):
    s = {**web.clean({"paper": [297, 210], **k}), "machine": [430, 297]}
    return make_plan(T + "/a.svg", f"{T}/{name}", s, T + "/cache.npz")


def preview(l):
    """The points the browser gets."""
    with open(f"{T}/plan/l{l['id']}.bin", "rb") as f:
        b = f.read()
    n, k = np.frombuffer(b, np.uint32, 2)
    return np.frombuffer(b, np.float32, 2 * k, 8 + 4 * (n + 1) + 8 * n).reshape(-1, 2)


d = svgread.read(T + "/a.svg")
for k in ({}, {"rotate": 90}, {"rotate": 180, "margin": 30}, {"rotate": 270, "dx": 4, "dy": -7},
          {"fit": False, "scale": 80, "center": False, "dx": 10}):
    m = plan(join=0, sort=False, clip=False, **k)
    a, b, c, e, f, g = m["xf"]
    want = d["pts"] @ np.array([[a, e], [b, f]]) + (c, g)
    x = cKDTree(want).query(preview(m["layers"][0]))[0].max()
    check(f"paper and file coordinates agree {k}", x < 0.03, f"{x:.4f} mm")

A = [[8, 8], [90, 8], [90, 70], [8, 70]]
B = [[60, 40], [150, 40], [150, 125], [60, 125]]


def inside(q):
    share = [sum(q[0][0] < x1 + (x2 - x1) * t < q[1][0] and q[0][1] < y1 + (y2 - y1) * t < q[2][1]
                 for t in np.linspace(0.005, 0.995, 100)) for x1, y1, x2, y2 in lines]
    return np.array(share) > 50


ia, ib = inside(A), inside(B)
m = plan(join=0, areas=[{"to": "Layer 2", "poly": A}, {"to": "Layer 3", "poly": B}])
n = {l["name"]: l["paths"] for l in m["layers"]}
want = {"#0000ff": int((~ia & ~ib).sum()), "Layer 2": int((ia & ~ib).sum()), "Layer 3": int(ib.sum())}
check("lines end up in the circled layer", all(abs(n[k] - want[k]) <= 1 for k in want), f"{n}, expected {want}")
check("no line is lost or doubled", sum(n.values()) == len(lines))
check("own layers are marked", [l["own"] for l in m["layers"]] == [False, True, True])
m2 = plan("p2", join=0, areas=[{"to": "Layer 2", "poly": A}, {"to": "", "poly": B}])
n2 = {l["name"]: l["paths"] for l in m2["layers"]}
check("back to the original layer", abs(n2["Layer 2"] - want["Layer 2"]) <= 1 and sum(n2.values()) == len(lines), str(n2))
m3 = plan("p3", join=0, areas=[{"to": "All", "poly": [[-9, -9], [999, -9], [999, 999], [-9, 999]]}])
check("everything in one own layer", [l["paths"] for l in m3["layers"]] == [0, len(lines)])
m4 = plan("p4", join=0, rotate=90, margin=40, areas=[{"to": "Layer 2", "poly": A}])
check("circled lines stay the same with other settings", abs(m4["layers"][1]["paths"] - int(ia.sum())) <= 1)
check("one pen for everything", [l["name"] for l in plan("p5", layerMode="one")["layers"]] == ["#all"])
check("no entry without own layers", "areas" not in web.clean({"areas": []}))
for bad in ([{"to": "x", "poly": [[1, 1], [2, 2]]}], [{"to": "x"}], [{"to": "x", "poly": [["a", 1]] * 3}]):
    try:
        web.clean({"areas": bad})
        refused = False
    except (web.Bad, KeyError, ValueError):
        refused = True
    check("nonsense is refused", refused)

rig = Rig(T + "/data", 6)
S = rig.status
check("motors are off after the start", not S()["motors"])
rig.cmd("motorsOn")
s = S()
check("motors on, home position still needed", s["motors"] and not s["homed"])
rig.cmd("motorsOff", force=True)
check("motors off", not S()["motors"])
rig.cmd("stop")
time.sleep(0.5)
s = S()
check("stop without a plot does no harm", s["state"] == "ready" and not s["err"], str(s["msg"]))
own = m["layers"][2]["id"]
job = {"dir": T + "/plan", "file": "a", "label": "Layer 3"}
rig.cmd("home")
rig.cmd("start", **job, layers=[own])
rig.wait(lambda s: s["job"] and s["job"]["path"] > 8)
r = rig.cmd("motorsOff")
check("locked during a plot without confirmation", key(r.get("error")) == "motor.locked")
r = rig.cmd("motorsOff", force=True)
s, p = S(), rig.progress(own)
check("plot aborted, motors off, pen up", r["ok"] and not s["motors"] and not s["job"] and s["state"] == "ready" and not s["down"])
check("progress is saved", 8 <= p["path"] < p["paths"] and not p["done"], str(p))
r = rig.resume(own, **job)
check("continue only after setting the home position", not r["ok"], str(r["error"]))
rig.cmd("motorsOn")
rig.cmd("home")
rig.resume(own, **job)
rig.wait(lambda s: s["job"])
rig.cmd("pause")
rig.wait(lambda s: s["state"] == "paused")
r = rig.cmd("motorsOff", force=True)
s = S()
check("off while paused", r["ok"] and not s["motors"] and not s["job"] and s["state"] == "ready")
rig.cmd("home")
rig.resume(own, **job)
rig.idle()
check("finished afterwards", rig.progress(own)["done"])
rig.cmd("motorsOff", force=True)
check("off after the plot", not S()["motors"])
rig.cmd("home")
rig.cmd("start", **job, layers=[own])
rig.wait(lambda s: s["job"] and s["job"]["path"] > 3)
rig.cmd("cancel")
rig.wait(lambda s: not s["job"])
rig.cmd("motorsOff", force=True)
rig.wait(lambda s: s["state"] == "ready" and not s["motors"], 20)
check("off right after ending a plot", True)
finish()
