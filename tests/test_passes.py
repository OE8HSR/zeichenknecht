"""Several passes: the whole layer is drawn, then repeated from the start. Pause, end and resume work in any round."""
import numpy as np
from rig import Rig, check, difference, drawn, finish, folder, make_plan, planned, write_svg

T = folder()
P = T + "/plan"
rng = np.random.default_rng(7)
lines = [(rng.uniform(60, 100), rng.uniform(10, 120), rng.uniform(60, 100), rng.uniform(10, 120)) for _ in range(6)]
write_svg(T + "/a.svg", '<g fill="none" stroke="#c00"><circle cx="30" cy="60" r="12"/>'
          + "".join(f'<path d="M{a:.2f} {b:.2f}L{c:.2f} {d:.2f}"/>' for a, b, c, d in lines)
          + '</g><path d="M110 20H140M110 30H140" fill="none" stroke="#00c"/>')
red, blue = (l["id"] for l in make_plan(T + "/a.svg", P, {"paper": [297, 210]}, T + "/cache.npz")["layers"])
rig = Rig(T + "/data", 15)
job = {"dir": P, "file": "a"}
rig.cmd("home")


def strokes(t):
    """Start and end of every line, in the order they were drawn."""
    out = []
    for i in range(1, len(t)):
        if t[i, 0]:
            if not t[i - 1, 0]:
                out.append([t[i - 1, 1:], None])
            out[-1][1] = t[i, 1:]
    return np.array(out).reshape(-1, 4)


def run(*layers, **passes):
    begin = len(rig.ebb()["trace"])
    rig.plot(**job, layers=list(layers), passes={k[1:]: v for k, v in passes.items()}, seconds=90)
    return np.array(rig.ebb()["trace"])[begin:]


def same(a, b):
    return a.shape == b.shape and np.abs(a - b).max() < 0.03


once = strokes(run(red))
n = len(once)
for k in (2, 3):
    t = run(red, **{f"l{red}": k})
    x, p = max(difference(planned(P, red), drawn(t))), rig.progress(red)
    check(f"{k} passes: the whole layer, then again from the start", same(strokes(t), np.tile(once, (k, 1))) and x < 0.05
          and p["done"] and p["path"] == p["paths"] == k * n, f"{x:.3f} mm, {len(strokes(t))} lines")

three = {"passes": {str(red): 3}}
for what in ("pause", "cancel"):
    begin = len(rig.ebb()["trace"])
    rig.cmd("start", **job, layers=[red], **three)
    rig.wait(lambda s: s["job"] and s["job"]["path"] == n + 2 and s["job"]["slice"] > 5)
    rig.cmd(what)
    if what == "pause":
        s = rig.wait(lambda s: s["state"] == "paused")
        check("paused in round 2", n < s["job"]["path"] < 2 * n and s["job"]["paths"] == 3 * n)
        rig.cmd("resume")
    else:
        rig.idle()
        p = rig.progress(red)
        check("ended in round 2, not finished", n < p["path"] < 2 * n and p["paths"] == 3 * n and not p["done"], str(p))
        rig.resume(red, **job, **three)
    rig.idle(90)
    t = np.array(rig.ebb()["trace"])[begin:]
    s, x = strokes(t), max(difference(planned(P, red), drawn(t)))
    check("continued in the same round", rig.progress(red)["done"] and len(s) in (3 * n, 3 * n + 1) and same(s[-n:], once)
          and same(s[:n], once) and x < 0.05, f"{len(s)} parts, {x:.3f} mm")

s = strokes(run(red, blue, **{f"l{red}": 2}))
check("two layers: only the chosen one is repeated", same(s[:2 * n], np.tile(once, (2, 1))) and len(s) == 2 * n + 2)
begin = len(rig.ebb()["trace"])
rig.plot(**job, layers=[red], path=n + 3, passes={str(red): 2})
s = strokes(np.array(rig.ebb()["trace"])[begin:])
check("starting at a line of round 2", same(s, once[3:]))
finish()
